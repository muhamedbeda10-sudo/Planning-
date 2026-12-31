"""The library of a plan made from confirmed projects (core/project_library.py; docs/tasks/README.md, T022, T023): on the repo's own
library and projects the test writes."""
import csv, json, os, shutil, subprocess, sys, tempfile, time, unittest
from unittest import mock
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
import app  # noqa: E402
from core import common, free_nest, library, plans, project_library as L, projects, runner  # noqa: E402

NEW = '99999E01M01'                                 # no model of the library
ring = lambda *p: [['L', *a, *b] for a, b in zip(p, p[1:] + p[:1])]


def part(n, length, width, thickness=5, group='TN', machine='laser', pieces=2, **o):
    return dict(dict(key=f'{length}x{width}-0', box=[0, 0, length, width], label=f'{thickness:g}mm MS {n}', number=n, length=length, width=width, thickness=thickness, material='MS', pieces=pieces, group=group, assembly='', machine=machine,
                     holes=0, area=float(length * width), outline=ring((10, 20), (10 + length, 20), (10 + length, 20 + width), (10, 20 + width)), inside=[]), **o)


def rows(folder, name=L.PARTS):
    with open(os.path.join(folder, name), encoding='utf-8', newline='') as f: return list(csv.DictReader(f))


class Case(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(d.cleanup); self.d = d.name
        p = mock.patch.object(projects, 'ROOT', os.path.join(self.d, 'projects')); p.start(); self.addCleanup(p.stop)
        self.cfg = app.CFG | dict(python=sys.executable); self.home = os.path.join(self.cfg['library_root'], '10_TX_Library')
        self.old = next(m for m in sorted({r['model_id'] for r in rows(self.home)}) if {'CF', 'CB', 'TN', 'TC'} <= {r['plan_group'] for r in rows(self.home) if r['model_id'] == m})

    def project(self, model, *parts, version=1, missing=()):
        d = os.path.join(projects.ROOT, model, str(version)); os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, 'version.json'), 'w') as f: json.dump(dict(file='a.dxf', at='2026-12-30T10:00:00', sha256='x', before=None, same={}), f)
        with open(projects._at(model, version, 'confirmed.json'), 'w') as f: json.dump(dict(model=model, version=version, parts=parts, out=[], missing=list(missing)), f)
        projects._use(model, version)

    def folder(self, name): os.makedirs(f := os.path.join(self.d, name)); return f


class Library(Case):
    def test_source_by_model(self):
        """the drawing is the whole of the model's sheet parts, its profiles and fins and every other model stay as they were"""
        self.project(self.old, part(1, 400, 300), part(2, 200, 50, machine='saw', group='CB'), part(3, 90, 90, machine='none'))
        was, now = rows(self.home), rows(L.write(self.cfg, self.folder('p'))); own = [r for r in now if r['model_id'] == self.old]
        self.assertEqual([r for r in now if r['model_id'] != self.old], [r for r in was if r['model_id'] != self.old])
        self.assertEqual([r for r in own if r['kind'] != L.KIND], [r for r in was if r['model_id'] == self.old and not projects.sheet_part(r)])
        self.assertEqual([(r['part_name'], r['machine'], r['qty_per_unit'], r['L_mm']) for r in own if r['kind'] == L.KIND], [('5mm MS 1', 'Bodor laser', '2', '400'), ('5mm MS 2 (200×50)', 'Saw / manual', '2', '200')])

    def test_nothing_without_a_project(self):
        f = self.folder('p'); self.assertIsNone(L.write(self.cfg, f)); self.assertEqual(os.listdir(f), []); self.assertNotIn('PLAN_LIBRARY', runner.engine_env(f)); self.assertEqual(L.drawings(f, [self.old]), [])
        self.project(self.old, part(1, 400, 300)); projects._use(self.old, 0); self.assertIsNone(L.write(self.cfg, f))                     # back to today's data

    def test_plan_keeps_its_version(self):
        self.project(self.old, part(1, 400, 300)); a, b, c = map(self.folder, 'abc'); L.write(self.cfg, a); self.project(self.old, part(1, 500, 300), version=2); self.project(NEW, part(1, 50, 40))
        self.assertEqual(L.drawings(a, [self.old, NEW, 'x']), [dict(model=self.old, version=1, use=2, undrawn=[], loose=0), dict(model=NEW, version=None, use=1, undrawn=[], loose=0), dict(model='x', version=None, use=None, undrawn=[], loose=0)])
        L.write(self.cfg, b, like=a); self.assertEqual((L.sources(b), rows(L.of_plan(b))), ({self.old: 1}, rows(L.of_plan(a)))); self.assertEqual(runner.engine_env(b)['PLAN_LIBRARY'], L.of_plan(b))
        self.assertIsNone(L.write(self.cfg, self.folder('e'), like=c))                                        # a preview of today's data is nested from today's data
        out = os.path.join(a, '_run', 'out'); os.makedirs(out); self.assertEqual((L.above(out), L.above(c)), (os.path.abspath(a), None))

    def test_drawing_only(self):
        self.project(NEW, part(1, 400, 300)); self.assertNotIn(NEW, {r['model_id'] for r in rows(self.home, L.MODELS)}); self.assertIn(NEW, library.model_ids(self.cfg))
        self.assertEqual([r['status'] for r in rows(L.write(self.cfg, self.folder('p')), L.MODELS) if r['model_id'] == NEW], [L.ONLY_DRAWN])

    def test_demand_warnings(self):
        """a drawn model has no estimated sizes, but a part list that is missing is still said; one that only its drawing names has no profiles in the plan"""
        self.project(self.old, part(1, 400, 300)); self.project(NEW, part(1, 50, 40)); r = lambda m, s: dict(model=m, status=s)
        self.assertEqual(runner._gaps([r('other', 'PARTIAL - 1'), r('other', 'PARTIAL - 1'), r('whole', 'COMPLETE')]), ['1 models are PARTIAL in the library (some part sizes estimated; listed in the plan flags)'])
        self.assertEqual(runner._gaps([r(NEW, L.ONLY_DRAWN)]), [f'Known from the drawing alone, so their profiles and fins are not planned: {NEW}'])
        self.assertEqual(runner._gaps([r(self.old, L.MISSING)]), [f'No part list for some assemblies; units of these are listed in the plan as not planned: {self.old}'])

    def test_status(self):
        """complete only where every assembly has a part list by the build's rule, else release item 6 stops the plan; the preview says what the plan writes"""
        est = 'PARTIAL - 2 item(s) estimated/to confirm'; data = rows(self.home); _, models = common.read_csv(os.path.join(self.home, L.MODELS)); has = lambda m: {x['plan_group'] for x in data if x['model_id'] == m}
        whole = next(m['model_id'] for m in models if L.ESTIMATED.fullmatch(m['status']) and has(m['model_id']) >= {'TN', 'TC', 'CF', 'CB'}); no_cb = next(m['model_id'] for m in models if L.ESTIMATED.fullmatch(m['status']) and 'CB' not in has(m['model_id']))
        parts = [part(i, 400 + i, 300) | dict(group=g) for i, g in enumerate(('TN', 'TC', 'CF', 'CB'), 1)]
        self.project(whole, *parts); self.project(no_cb, *parts[:3]); self.project(NEW, *parts); p = self.folder('p'); L.write(self.cfg, p)
        self.assertEqual(L.statuses(self.cfg), {whole: 'COMPLETE', no_cb: L.MISSING, NEW: L.ONLY_DRAWN}); self.assertEqual(L.statuses(self.cfg, p), L.statuses(self.cfg)); self.assertEqual(L.statuses(self.cfg, self.folder('q')), {})

    def test_nothing_of_it_is_cut(self): self.project(NEW, part(1, 400, 300, machine='none')); self.assertEqual(L.statuses(self.cfg), {NEW: L.ONLY_DRAWN})

    def test_unknown_model(self): self.project(NEW, part(1, 400, 300)); projects._use(NEW, 0); self.assertNotIn(NEW, library.model_ids(self.cfg))

    def test_a_missing_assembly_is_said(self):
        self.project(self.old, part(1, 400, 300), missing=['CB']); self.assertEqual([r['status'] for r in rows(L.write(self.cfg, self.folder('p')), L.MODELS) if r['model_id'] == self.old], [L.MISSING])

    def test_an_outline_is_its_box(self):
        """two parts laid edge to edge by their boxes touch: no point stands outside the box, not by a hair"""
        o = L.shape(part(1, 616, 280, outline=ring((.00046, 0), (616.00049, .00049), (616.0004, 280.00048), (0, 280.0003)))); xs, ys = zip(*o['outer']); self.assertEqual((min(xs), min(ys), max(xs), max(ys)), (0, 0, *o['bbox']))


    def test_the_inside_of_a_letter_goes_along(self):
        """turned and moved with the part; its cut and its pierce are counted"""
        sys.path.insert(0, os.path.join(APP, 'engine', 'plan_build', 'plan')); self.addCleanup(sys.path.pop, 0)
        import cut_time
        p = part(1, 400, 300, outline=ring((10, 20), (310, 20), (310, 420), (10, 420)), inside=[ring((100, 100), (140, 100), (140, 160), (100, 160))]); more = p | dict(letters=[ring((110, 120), (130, 120), (130, 140), (110, 140))])
        a, b = L.shape(p), L.shape(more); self.assertEqual(a['letters'], []); c, = b['letters']; h, = b['holes']; self.assertEqual(b['bbox'], [400, 300])
        for k in (0, 1): self.assertTrue(min(q[k] for q in h) < min(q[k] for q in c) and max(q[k] for q in c) < max(q[k] for q in h))
        size = dict(L=400, W=300); self.assertEqual([round(y - x, 6) for x, y in zip(cut_time.piece(size, a), cut_time.piece(size, b))], [80, 1])

    def test_a_part_keeps_what_was_cut_of_it(self):
        """the names a part had in another version, by its stock, assembly and shape; never those of today's data"""
        def names(f, *two):
            for v, parts in enumerate(two, 1): self.project(self.old, *parts, version=v)
            return sorted((a['name'], b['name']) for _, a, b in L.sources(os.path.dirname(L.write(self.cfg, self.folder(f))), L.NAMES))
        self.assertEqual(names('a', [part(1, 400, 300), part(2, 777, 333, row='x')], [part(4, 777, 333, row='x', machine='saw'), part(7, 400, 300), part(8, 90, 20)]), [('5mm MS 1', '5mm MS 7'), ('5mm MS 2', '5mm MS 4 (777×333)')])
        # holes elsewhere, another material, another thickness, another assembly, two of a shape: not the same part
        for i, to in enumerate((dict(key='other-0'), dict(material='SS'), dict(thickness=6), dict(group='TC'))): self.assertEqual(names(f'c{i}', [part(1, 400, 300)], [part(3, 400, 300, **to)]), [])
        self.assertEqual(names('d', [part(1, 400, 300), part(2, 400, 300)], [part(3, 400, 300)]), [])

    def test_pieces_under_a_name_the_plan_has_not_are_said(self):
        self.project(self.old, part(1, 400, 300)); f = self.folder('p'); L.write(self.cfg, f)
        with open(os.path.join(f, 'cut_loose.json'), 'w') as x: json.dump({self.old: 4, 'x': 3}, x)
        self.assertEqual([d['loose'] for d in L.drawings(f, [self.old, 'x'])], [4, 0])
        projects._use(self.old, 0); g = self.folder('q'); shutil.copy(os.path.join(f, 'cut_loose.json'), g)          # taken out of use: the plan of today's data says it too
        self.assertEqual([(d['version'], d['use'], d['loose']) for d in L.drawings(g, [self.old])], [(None, None, 4)])


class Outlines(Case):
    """a drawing that is uploaded and not confirmed gives today's parts the shapes they lack, and nothing else"""
    def lacking(self):
        """a laser part of the library without a drawing, whose size and thickness its model has once"""
        sure = {r['part_id'] for r in rows(self.home, L.INDEX)}; own = [r for r in rows(self.home) if r['machine'].startswith('Bodor') and r['in_cut_set'] == 'Yes' and r['L_mm'] and r['W_mm']]
        return next(r for r in own if r['part_id'] not in sure and sum((q['model_id'], q['L_mm'], q['W_mm']) == (r['model_id'], r['L_mm'], r['W_mm']) for q in own) == 1)

    def upload(self, model, *parts, version=1, gaps=(), left_out=(), answers=None):
        d = os.path.join(projects.ROOT, model, str(version)); os.makedirs(d); said = lambda p: dict(key=p['key'], box=p['box'], length=p['length'], width=p['width'], area=p['area'], cut=1.0, holes=len(p['inside']), islands=0, solid=False, notes=[], outline=p['outline'], inside=p['inside'], column=[p['thickness'], 'MS'], nearest=[p['thickness'], 'MS'], led=False, far=False)
        for name, x in (('read', dict(parts=[said(p) for p in parts], gaps=list(gaps), left_out=list(left_out), model=model)), ('answers', answers or {}), ('version', dict(file='a.dxf', at='x', sha256='x', before=None, same={}))):
            with open(os.path.join(d, name + '.json'), 'w') as f: json.dump(x, f)

    def got(self, folder): return [r for r in rows(L.of_plan(folder), L.INDEX) if r['match_method'] == 'uploaded drawing']

    def test_the_shape_and_nothing_else(self):
        r = self.lacking(); m, t, a, b = r['model_id'], *(float(r[k]) for k in ('thk_mm', 'L_mm', 'W_mm')); f = self.folder('p'); before = L.stamp()
        cut = part(1, a + .4, b, t, key='abc-0', outline=ring((0, 0), (a + .4, 0), (a + .4, b), (9, b), (0, b - 9)), area=(a + .4) * b - 40.5)
        self.upload(m, cut, part(2, a, b, t + 1)); self.assertNotEqual(L.stamp(), before); L.write(self.cfg, f)
        self.assertEqual([(x['part_id'], x['geometry_confidence'], float(x['geom_L_mm'])) for x in self.got(f)], [(r['part_id'], 'High', round(a + .4, 3))])
        self.assertEqual((rows(L.of_plan(f)), rows(L.of_plan(f), L.MODELS), L.sources(f), L.drawings(f, [m])), (rows(self.home), rows(self.home, L.MODELS), {}, []))         # counts, sizes and names stand
        with open(os.path.join(L.of_plan(f), L.SHAPES), encoding='utf-8') as h: o = json.load(h)[self.got(f)[0]['geom_id']]
        self.assertEqual((len(o['outer']), o['read'], o['drawn']), (5, True, False))
        g = self.folder('g'); L.write(self.cfg, g, like=self.folder('old')); self.assertEqual(len(self.got(g)), 1)                          # the drawing came after the plan was built: its nesting takes the shape

    def test_what_is_in_doubt_stays_open(self):
        r = self.lacking(); m, t, a, b = r['model_id'], *(float(r[k]) for k in ('thk_mm', 'L_mm', 'W_mm'))
        self.upload(m, part(1, a, b, t, key='abc-0'), part(2, a, b, t, key='def-0', area=a * b - 50, outline=ring((0, 0), (a, 0), (a, b), (10, b), (0, b - 10)))); self.assertIsNone(L.write(self.cfg, self.folder('two')))            # two shapes of its size
        self.upload(m, part(1, a, b, t + 1), version=2); self.assertIsNone(L.write(self.cfg, self.folder('thickness')))
        self.upload(m, part(1, a + 1.5, b, t), version=3); self.assertIsNone(L.write(self.cfg, self.folder('size')))
        self.upload(m, part(1, a, b, t, key='abc-0'), part(2, a, b, t, key='abc-1'), version=4); self.assertIsNotNone(L.write(self.cfg, self.folder('same')))          # one shape drawn twice
        projects._use(m, 0); self.assertIsNone(L.write(self.cfg, self.folder('out')))                                                        # a person went back to today's data

    def shape_of(self, folder, model, part, size, thk):
        """what the engine lays for a row of the plan -> (its outline, its confidence)"""
        a, b = size; code = f"import nesting, pandas as pd; s = nesting.Library().shape(pd.Series(dict(model={model!r}, part={part!r}, L={a}, W={b}, thk={thk})), 'TC'); print(s['outline'], s.get('geo_conf'))"
        x = subprocess.run([sys.executable, '-W', 'ignore', '-c', code], cwd=os.path.join(APP, 'engine', 'plan_build', 'plan'), env=runner.engine_env(folder, CL_ROOT=self.cfg['library_root']), capture_output=True, text=True); self.assertEqual(x.returncode, 0, x.stderr[-1500:])
        return tuple(x.stdout.split())

    def test_it_serves_its_own_part_alone(self):
        """two parts of one name in a model: of one size in another thickness, and of a size 1 mm off with a drawing of its own"""
        lug = '40015E11M11'; self.upload(lug, part(1, 100, 100, 16, inside=[[['C', 50, 50, 10]]])); f = self.folder('lug'); L.write(self.cfg, f)
        own = lambda t: self.shape_of(f, lug, 'Lifting lug (100×100)', (100., 100.), t)
        for t in (16., 10.): self.assertNotIn('CF-001-O', own(t)[0])          # the ERP may have the 10 mm one cut at 16 mm too: neither is told from the other
        self.assertNotEqual(own(10.)[1], 'High')
        r = next(r for r in rows(self.home) if r['part_id'] == '44002E17M14-TN-009'); one = '44002E17M14'; self.upload(one, part(1, 140, 90, 10)); f = self.folder('erp'); L.write(self.cfg, f)
        self.assertIn('TN-009-O', self.shape_of(f, one, r['part_name'], (140., 90.), 16.)[0])          # D023: it is cut at the ERP's 16 mm and is the same part, the only one of its name and size
        m = '14005E18M15'; a, b = (next(r for r in rows(self.home) if r['part_id'] == f'{m}-{k}') for k in ('TN-021', 'TN-022')); size = lambda r: (float(r['L_mm']), float(r['W_mm']))
        self.upload(m, part(1, size(b)[0] + .2, size(b)[1], float(b['thk_mm']))); g = self.folder('cover'); L.write(self.cfg, g); self.assertEqual([r['part_id'] for r in self.got(g) if r['model_id'] == m], [b['part_id']])
        at = lambda r: self.shape_of(g, m, r['part_name'], size(r), float(r['thk_mm'])); self.assertIn('TN-022-O', at(b)[0]); self.assertNotIn('TN-022-O', at(a)[0]); self.assertEqual(at(a)[1], 'High')

    def test_an_open_question_gives_no_shape(self):
        """a hole that does not close is not in what was read: the part would be cut without it"""
        r = self.lacking(); m, t, a, b = r['model_id'], *(float(r[k]) for k in ('thk_mm', 'L_mm', 'W_mm')); p = part(1, a, b, t); n = iter(range(1, 99)); key = p['key']
        gap = lambda box: dict(key='g', at=box[:2], box=box, size=.3, lines=4, parts=[], without=[]); left = lambda kind, box, **o: dict(key='l', kind=kind, why='x', count=1, box=box, lines=1, parts=[], without=[], on=key, **o)
        def made(**o): v = next(n); self.upload(m, p, version=v, **o); return L.write(self.cfg, self.folder(f'q{v}')) is not None
        self.assertTrue(made()); self.assertTrue(made(gaps=[gap([a + 50, 0, a + 60, 9])]))                        # one that lies elsewhere
        self.assertFalse(made(gaps=[gap([5, 5, 9, 9])])); self.assertTrue(made(gaps=[gap([5, 5, 9, 9])], answers={'gap:g': dict(rev=1, value=dict(out=True))}))          # a person said it is nothing
        self.assertFalse(made(left_out=[left('mark', [5, 5, 9, 9])])); self.assertFalse(made(left_out=[left('defect', [5, 5, 9, 9])]))
        self.upload(m, p, version=90); self.assertEqual([p['asked'] for p in L._drawn(self.cfg, m, 90)], [False])
        asked = dict(parts=[p], questions=[dict(kind='row', items=[dict(part=key)]), dict(kind='opened', items=[dict(part=key)])]); self.assertEqual(L._asked(asked), {key})          # a second question hides the first on the part
        self.assertEqual(L._asked(dict(parts=[p], questions=[dict(kind='title', items=[{}])])), {key})
        with open(projects._at(m, 90, 'read.json'), 'w') as f: f.write('{')
        L._DRAWN.clear(); self.assertIsNone(L.write(self.cfg, self.folder('broken')))                              # a damaged file stops no plan

    def test_a_name_is_read_as_the_engine_reads_it(self):
        names = sorted({r['part_name'] for r in rows(self.home)}); code = "import sys, json, nesting; print(json.dumps([nesting.norm(n) for n in json.load(sys.stdin)]))"
        x = subprocess.run([sys.executable, '-W', 'ignore', '-c', code], input=json.dumps(names), cwd=os.path.join(APP, 'engine', 'plan_build', 'plan'), env=runner.engine_env(self.folder('n'), CL_ROOT=self.cfg['library_root']), capture_output=True, text=True)
        self.assertEqual(json.loads(x.stdout), [L._norm(n) for n in names])

    def test_twins_have_one_shape_or_none(self):
        """two parts of one name, thickness and size: the plan cannot tell them apart, so one is never cut by the other's shape"""
        m = '14002E13M13'; two = [r for r in rows(self.home) if r['part_id'] in (f'{m}-TC-002', f'{m}-TN-012')]; a, b, t = (float(two[0][k]) for k in ('L_mm', 'W_mm', 'thk_mm')); at = lambda x, r: part(1, a, b, t, inside=[[['C', x, b / 2, 3]]], row=r['part_id'], answered=['row'])
        ask = lambda *ps: len(L.outlines(two, [], {m: list(ps)})[0]); self.assertEqual((ask(at(10, two[0]), at(40, two[1])), ask(at(10, two[0]), at(10, two[1]))), (0, 2))
        self.assertEqual(len(L.outlines(two, [dict(part_id=two[1]['part_id'], geometry_confidence='High', geom_L_mm=str(a), geom_W_mm=str(b))], {m: [at(10, two[0])]})[0]), 0)

    def test_a_corrected_drawing_is_read_anew(self):
        r = self.lacking(); m, t, a, b = r['model_id'], *(float(r[k]) for k in ('thk_mm', 'L_mm', 'W_mm')); hole = lambda x, y, d: part(1, a, b, t, inside=[[['C', x, y, d / 2]]])
        def circles(folder):
            with open(os.path.join(L.of_plan(folder), L.SHAPES), encoding='utf-8') as h: o = json.load(h)
            return [o[x['geom_id']]['circles'][0][2] for x in self.got(folder)]
        self.upload(m, hole(15, 25, 6)); f = self.folder('one'); L.write(self.cfg, f); self.assertEqual(circles(f), [3])
        self.upload(m, hole(15, 25, 8), version=2); g = self.folder('two'); L.write(self.cfg, g, like=f); self.assertEqual(circles(g), [4])
        self.upload(m, hole(15, 25, 8), version=3); n = self.folder('three'); L.write(self.cfg, n, like=g); ids = [[x['geom_id'] for x in self.got(x)] for x in (f, g, n)]; self.assertEqual((ids[1] == ids[2], ids[0] == ids[1]), (True, False))          # one shape keeps its name, and the nest a hand made of it
        projects._use(m, 0); h = self.folder('out'); L.write(self.cfg, h, like=f); self.assertEqual((self.got(h), rows(L.of_plan(h), L.INDEX)[0].keys()), ([], rows(self.home, L.INDEX)[0].keys()))
        k = lambda x: x['part_id']; self.assertEqual(sorted(rows(L.of_plan(h), L.INDEX), key=k), sorted(rows(self.home, L.INDEX), key=k))          # the library's own rows are back

    def test_a_drawing_that_shows_more_than_the_data(self):
        """a top plate of today's data without its bushing bolts' holes: it is cut as drawn; where the drawing has two shapes, or a question open, the part is not sure"""
        index = rows(self.home, L.INDEX); lib = {r['part_id']: r for r in rows(self.home)}
        with open(os.path.join(self.home, L.SHAPES), encoding='utf-8') as h: shapes = json.load(h)
        i = next(i for i in index if i['geometry_confidence'] == 'High' and i['match_method'] == 'cut_size' and not shapes[i['geom_id']]['holes'] and shapes[i['geom_id']]['circles'] and not lib[i['part_id']]['area_mm2'] and lib[i['part_id']]['in_cut_set'].startswith('Yes')
                 and L._alike([float(i[k]) for k in ('geom_L_mm', 'geom_W_mm')], [float(lib[i['part_id']][k]) for k in ('L_mm', 'W_mm')], .01) and sum(x['part_id'] == i['part_id'] for x in index) == 1 and sum(L._norm(x['part_name']) == L._norm(i['part_name']) for x in lib.values() if x['model_id'] == i['model_id']) == 1)
        o = shapes[i['geom_id']]; m, r = i['model_id'], lib[i['part_id']]; a, b = o['bbox']; ring_ = ring(*(o['outer'][:-1] if o['outer'][0] == o['outer'][-1] else o['outer'])); holes = [[['C', *c]] for c in o['circles']]
        at = lambda *more: part(1, a, b, float(r['thk_mm']), outline=ring_, inside=[*holes, *more]); same, more, other = at(), at([['C', a / 3, b / 3, 3]]), at([['C', a / 2, b / 3, 3]])
        ask = lambda *ps: (lambda got, unlike: ([p['inside'] == more['inside'] for _, p, _ in got], i['part_id'] in unlike))(*L.outlines([r], [i], {m: list(ps)}, shapes=shapes))
        self.assertEqual([ask(same), ask(more), ask(more, same), ask(more, other), ask(more | dict(asked=True)), ask(same | dict(asked=True)), ask()], [([], False), ([True], True), ([], True), ([], True), ([], True), ([], True), ([], False)])
        wide = part(1, a, b, float(r['thk_mm']), outline=ring_, inside=[[['C', x, y, q + .4]] for x, y, q in o['circles']]); self.assertEqual(ask(wide), ([False], True))          # its holes are 0.8 mm wider
        said = lambda p, *who: p | dict(row=who[0], answered=['row']); own = i['part_id']; self.assertEqual([ask(same, said(more, own)), ask(said(same, own), more), ask(same, said(more, 'other'))], [([True], True), ([], False), ([], False)])          # a person said which one it is
        twin, bored = r | dict(part_id='twin', part_name='Twin'), dict(shapes, bored=L.shape(more)); pair = lambda ps, geo: (lambda got, unlike: ([(x['part_id'], p['inside'] == more['inside']) for x, p, _ in got], sorted(unlike)))(*L.outlines([r, twin], [i, i | dict(part_id='twin', geom_id=geo)], {m: ps}, shapes=bored))
        self.assertEqual(pair([same, more], 'bored'), ([], []))                                      # each has its own, as today's data says
        self.assertEqual(pair([same, more], i['geom_id']), ([], sorted([own, 'twin'])))              # both plain today, one drawn with a hole: which one is not known
        self.assertEqual(pair([more], i['geom_id'])[1], sorted([own, 'twin'])); self.assertEqual(pair([said(more, 'twin')], i['geom_id'])[0], [('twin', True)])          # the other's shape replaces no sure one
        two = r | dict(model_id='10001E11M11', part_id='other'); got, unlike = L.outlines([r, two], [i, i | dict(model_id='10001E11M11', part_id='other')], {m: [more]}, shapes=shapes); self.assertEqual((len(got), unlike), (1, {i['part_id'], 'other'}))          # the same design drawing in a model that shows nothing
        def of(folder): return [(x['match_method'], x['geometry_confidence']) for x in rows(L.of_plan(folder), L.INDEX) if x['part_id'] == i['part_id']]
        self.upload(m, more); f = self.folder('more'); L.write(self.cfg, f); self.assertEqual(of(f), [(L.LENT[0], 'High')])
        self.upload(m, more, other, version=2); g = self.folder('both'); L.write(self.cfg, g, like=f); self.assertEqual(of(g), [(L.UNLIKE, 'Medium')])
        self.upload(m, same, version=3); h = self.folder('same'); L.write(self.cfg, h, like=g); self.assertEqual(of(h), [(i['match_method'], 'High')])

    def test_another_area_is_another_part(self):
        r = next(r for r in rows(self.home) if r['part_id'] == '40021E11M11-CF-001'); a, b, t, area = (float(r[k]) for k in ('L_mm', 'W_mm', 'thk_mm', 'area_mm2')); p = part(1, a, b, t); ask = lambda **d: L.outlines([r], [], d)[0]
        self.assertEqual((ask(**{r['model_id']: [p]}), ask(A=[p], B=[p])), ([], [])); self.assertEqual(len(ask(**{r['model_id']: [p | dict(area=area)]})), 1)


class OtherModels(Case):
    lacking = Outlines.lacking
    """a part that its model does not draw takes the shape of the others, only where two or more have it and all draw it alike"""
    def ask(self, **drawn):
        r = self.r = self.lacking(); self.assertIsNotNone(r); index = rows(self.home, L.INDEX)
        return [(p, of) for q, p, of in L.outlines([r], index, {k if k != 'own' else r['model_id']: v for k, v in drawn.items()})[0]]

    def test_alike_or_nothing(self):
        r = self.lacking(); t, a, b = (float(r[k]) for k in ('thk_mm', 'L_mm', 'W_mm')); hole = lambda x, y: dict(inside=[[['C', x, y, 2.0]]], holes=1)
        at = lambda x, y, **o: part(1, a, b, o.pop('thickness', t), **hole(10 + x, 20 + y), **o); one, same, turned, other = at(5, 5), at(5, 5), at(a - 5, b - 5), at(5, b / 2)
        self.assertEqual([of for _, of in self.ask(A=[one], B=[same])], [['A', 'B']])
        self.assertEqual([of for _, of in self.ask(A=[one], B=[turned])], [['A', 'B']])                 # drawn the other way round
        notch = lambda *q: part(1, 100, 60, outline=ring((0, 0), (100, 0), *q)); self.assertFalse(L._one_shape([notch((100, 60), (60, 60), (50, 30), (40, 60), (0, 60)), notch((100, 60), (0, 60), (40, 60), (50, 30), (60, 60)) | dict(outline=ring((0, 0), (40, 60), (50, 30), (60, 60), (100, 0), (100, 60), (0, 60)))]))          # one set of corners, other lines
        self.assertEqual(self.ask(A=[one]), [])                                                         # one model alone
        self.assertEqual(self.ask(A=[one], B=[same], C=[other]), [])                                    # its hole stands elsewhere
        self.assertEqual(self.ask(A=[one], B=[same], own=[at(5, 5, thickness=t + 1)]), [])              # its own drawing has the size in another thickness
        self.assertEqual(self.ask(A=[one], B=[part(1, a, b, t, inside=[[['C', 15, 25, 2.4]]], holes=1)]), [])          # its hole is larger
        self.assertEqual(self.ask(A=[one], B=[same | dict(marks=[ring((30, 30), (40, 30), (40, 40))])]), [])          # lines on it
        self.assertEqual((self.ask(A=[one], B=[same], own=[other | dict(asked=True)]), self.ask(A=[one], B=[same], own=[other | dict(asked=True, thickness=None)]), self.ask(A=[one], B=[same], own=None)), ([], [], []))          # its own drawing has it, with a question open, or cannot be read
        self.assertEqual(self.ask(A=[one], B=[same], C=[same | dict(asked=True)]), [])
        near = lambda *of: other | dict(asked=True, thickness=None, under=set(of)); self.assertEqual((self.ask(own=[one, near(t + 2, t)]), len(self.ask(own=[one, near(t + 2)]))), ([], 1))          # asked whether it is of this thickness
        self.assertEqual([of for _, of in self.ask(A=[one], B=[same], own=[other])], [[r['model_id']]])          # its own drawing comes first


class Engine(Case):
    def test_the_nesting_reads_the_drawn_parts(self):
        self.project(NEW, part(1, 400, 300), part(2, 200, 50, machine='saw')); p, = free_nest.parts(self.cfg, NEW)['parts']
        self.assertEqual((p['L'], p['W'], p['thk'], p['per_unit']), (400, 300, 5, 2))

    def build(self, *demand, before=None):
        """a preview of the demand on the repo's library with its plans elsewhere -> (its settings, its folder); before(folder) = pressed between the preview and a second build from it"""
        import pandas as pd
        f, lib = os.path.join(self.d, 'd.xlsx'), os.path.join(self.d, 'lib'); pd.DataFrame(demand).to_excel(f, index=False)
        os.makedirs(os.path.join(lib, '90_Plans')); [os.symlink(os.path.join(self.cfg['library_root'], n), os.path.join(lib, n)) for n in os.listdir(self.cfg['library_root']) if n not in ('90_Plans', '97_App')]
        cfg = self.cfg | dict(library_root=lib)
        with open(f, 'rb') as x: did = runner.save_upload(self._testMethodName + '.xlsx', x.read())
        did = did['id'] if isinstance(did, dict) else did; self.assertEqual(runner.preview(cfg, did)['errors'], [])
        runner.start(cfg, did=did, start_date='2027-01-02', first=[], nesting=False); end = time.monotonic() + 120
        while runner._alive(runner._STATE['proc']): self.assertLess(time.monotonic(), end); time.sleep(.2)
        folder = runner._STATE['folder']
        with open(os.path.join(folder, 'app_run.log'), encoding='utf-8') as x: log = x.read()
        with open(next((os.path.join(folder, n) for n in os.listdir(folder) if n.endswith('_release_check.txt')), os.devnull), encoding='utf-8') as x: check = x.read()
        self.assertIn('RELEASE OK', log, check or log[-3000:]); book = next(n for n in os.listdir(folder) if n.endswith('.xlsx') and n.startswith('Cutting_Plan'))
        return cfg, did, folder, plans.read_plan(cfg, os.path.relpath(os.path.join(folder, book), lib)), check

    def test_a_drawn_rectangle_is_its_drawing(self):
        """its area, rounded, may stand a hair over its box; it is cut by its drawing, never by the outline of an old part of the same size"""
        known = library.model_ids(self.cfg); r = max((r for r in rows(os.path.join(self.home, 'nesting'), 'tx_part_nest_shape.csv') if r['model'] in known and r['bbox_L_mm'] and r['bbox_W_mm']), key=lambda r: float(r['bbox_L_mm']) * float(r['bbox_W_mm'])); a, b, m = float(r['bbox_L_mm']), float(r['bbox_W_mm']), r['model']
        self.project(m, part(1, a, b, area=a * b + .1)); f = self.folder('p'); L.write(self.cfg, f)
        code = f"import nesting, pandas as pd; print(nesting.Library().shape(pd.Series(dict(model={m!r}, part='5mm MS 1 ({round(a)}×{round(b)})', L={a}, W={b}, thk=5.0)), 'TN')['outline'])"
        x = subprocess.run([sys.executable, '-c', code], cwd=os.path.join(APP, 'engine', 'plan_build', 'plan'), env=runner.engine_env(f, CL_ROOT=self.cfg['library_root']), capture_output=True, text=True)
        self.assertEqual(x.stdout.strip(), f'geo:{m}-D1-5MS1', x.stderr[-1500:])

    def test_check_by_source(self):
        """a whole preview of a model that only its drawing knows, one assembly of it all on the saw: the release check counts every piece"""
        self.project(NEW, part(1, 400, 300), part(2, 700, 300, group='TC'), part(3, 200, 50, group='CB', machine='saw'), part(4, 600, 80, 3, group='CF'), part(5, 300, 40, machine='saw', assembly='FF Fin'))
        cfg, did, folder, plan, check = self.build(dict(Bom=NEW, SO='S1', CF=3, TC=3, TN=3, CB=3))
        self.assertIn(f'from the project drawing: {NEW} (version 1) | from the old data: none', check); self.assertEqual(plan['drawings'], [dict(model=NEW, version=1, use=1, undrawn=[], loose=0)])
        self.assertEqual(sorted((r['Part'].split(' (')[0], r['Qty (pcs)']) for r in plan['bodor']), [('3mm MS 4', 6), ('5mm MS 1', 6), ('5mm MS 2', 6)])
        self.assertEqual(sorted((r['Part'], r['Qty (pcs)']) for r in plan['profiles']), [('5mm MS 3 (200×50)', 6), ('5mm MS 5 (300×40)', 6)])
        projects._use(NEW, 0); src = os.path.join(folder, 'input', 'demand.xlsx'); src = src if os.path.exists(src) else None                # taken out of use: the plan is still nested from what it was made of
        self.assertEqual((runner.preview(cfg, did, path=src, own=folder)['errors'], len(runner.preview(cfg, did, path=src)['errors'])), ([], 1))

    def test_an_assembly_without_a_drawing_stops_nothing(self):
        """R9: today's data has bolts and bought parts for it; its units are said as not planned, whether the drawing lacks it or its parts are not cut"""
        beside = lambda m, g: {r['machine'] for r in rows(self.home) if r['model_id'] == m and r['plan_group'] == g and not projects.sheet_part(r)}
        status = {r['model_id']: r['status'] for r in rows(self.home, L.MODELS)}; m = next(m for m in sorted(status) if status[m] == 'COMPLETE' and beside(m, 'TC') and not any('aw' in x or 'Heg' in x for x in beside(m, 'TC')))
        self.project(m, part(1, 616, 280.125, area=172557.1), part(2, 90, 90, group='TC', machine='none'))
        bare = next(x for x in sorted(status) if x != m and status[x] == 'COMPLETE' and beside(x, 'CF') and any('aw' in y or 'Heg' in y for y in beside(x, 'CF'))); self.project(bare, part(1, 90, 90, machine='none', group='CF'))
        *_, plan, check = self.build(dict(Bom=m, SO='S1', TN=3, TC=3, CF=0, CB=0), dict(Bom=bare, SO='S2', TN=0, TC=0, CF=3, CB=0)); self.assertIn(f'{m} TC: its sheet parts are not in the drawing', check); self.assertIn(f'{bare} CF: its sheet parts are not in the drawing', check)
        self.assertEqual({d['model']: d['undrawn'] for d in plan['drawings']}, {m: ['TC'], bare: ['CF']}); self.assertTrue(any(r['Model (BOM)'] == bare for r in plan['profiles'])); self.assertEqual([(r['Part'].split(' (')[0], r['Qty (pcs)']) for r in plan['bodor']], [('5mm MS 1', 6)])


if __name__ == '__main__': unittest.main()
