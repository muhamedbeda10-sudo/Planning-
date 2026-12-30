"""The library of a plan made from confirmed projects (core/project_library.py; docs/tasks/README.md, T022, T023): on the repo's own
library and projects the test writes."""
import csv, json, os, sys, tempfile, time, unittest
from unittest import mock
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
import app  # noqa: E402
from core import free_nest, library, plans, project_library as L, projects, runner  # noqa: E402

NEW = '99999E01M01'                                 # no model of the library
ring = lambda *p: [['L', *a, *b] for a, b in zip(p, p[1:] + p[:1])]


def part(n, length, width, thickness=5, group='TN', machine='laser', pieces=2, **o):
    return dict(dict(label=f'{thickness:g}mm MS {n}', number=n, length=length, width=width, thickness=thickness, material='MS', pieces=pieces, group=group, assembly='', machine=machine,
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
        self.assertEqual([(r['part_name'], r['machine'], r['qty_per_unit'], r['L_mm']) for r in own if r['kind'] == L.KIND], [('5mm MS 1', 'Bodor laser', '2', '400'), ('5mm MS 2', 'Saw / manual', '2', '200')])

    def test_nothing_without_a_project(self):
        f = self.folder('p'); self.assertIsNone(L.write(self.cfg, f)); self.assertEqual(os.listdir(f), []); self.assertNotIn('PLAN_LIBRARY', runner.engine_env(f)); self.assertEqual(L.drawings(f, [self.old]), [])
        self.project(self.old, part(1, 400, 300)); projects._use(self.old, 0); self.assertIsNone(L.write(self.cfg, f))                     # back to today's data

    def test_plan_keeps_its_version(self):
        self.project(self.old, part(1, 400, 300)); a, b, c = map(self.folder, 'abc'); L.write(self.cfg, a); self.project(self.old, part(1, 500, 300), version=2); self.project(NEW, part(1, 50, 40))
        self.assertEqual(L.drawings(a, [self.old, NEW, 'x']), [dict(model=self.old, version=1, use=2), dict(model=NEW, version=None, use=1), dict(model='x', version=None, use=None)])
        L.write(self.cfg, b, like=a); self.assertEqual((L.sources(b), rows(L.of_plan(b))), ({self.old: 1}, rows(L.of_plan(a)))); self.assertEqual(runner.engine_env(b)['PLAN_LIBRARY'], L.of_plan(b))
        self.assertIsNone(L.write(self.cfg, self.folder('e'), like=c))                                        # a preview of today's data is nested from today's data
        out = os.path.join(a, '_run', 'out'); os.makedirs(out); self.assertEqual((L.above(out), L.above(c)), (os.path.abspath(a), None))

    def test_drawing_only(self):
        self.project(NEW, part(1, 400, 300)); self.assertNotIn(NEW, {r['model_id'] for r in rows(self.home, L.MODELS)}); self.assertIn(NEW, library.model_ids(self.cfg))
        self.assertEqual([r['status'] for r in rows(L.write(self.cfg, self.folder('p')), L.MODELS) if r['model_id'] == NEW], [L.ONLY_DRAWN])

    def test_unknown_model(self): self.project(NEW, part(1, 400, 300)); projects._use(NEW, 0); self.assertNotIn(NEW, library.model_ids(self.cfg))

    def test_a_missing_assembly_is_said(self):
        self.project(self.old, part(1, 400, 300), missing=['CB']); self.assertEqual([r['status'] for r in rows(L.write(self.cfg, self.folder('p')), L.MODELS) if r['model_id'] == self.old], [L.MISSING])

    def test_an_outline_is_its_box(self):
        """two parts laid edge to edge by their boxes touch: no point stands outside the box, not by a hair"""
        o = L.shape(part(1, 616, 280, outline=ring((.00046, 0), (616.00049, .00049), (616.0004, 280.00048), (0, 280.0003)))); xs, ys = zip(*o['outer']); self.assertEqual((min(xs), min(ys), max(xs), max(ys)), (0, 0, *o['bbox']))


class Engine(Case):
    def test_the_nesting_reads_the_drawn_parts(self):
        self.project(NEW, part(1, 400, 300), part(2, 200, 50, machine='saw')); p, = free_nest.parts(self.cfg, NEW)['parts']
        self.assertEqual((p['L'], p['W'], p['thk'], p['per_unit']), (400, 300, 5, 2))

    def test_check_by_source(self):
        """a whole preview of a model that only its drawing knows, one assembly of it all on the saw: the release check counts every piece"""
        import pandas as pd
        self.project(NEW, part(1, 400, 300), part(2, 700, 300, group='TC'), part(3, 200, 50, group='CB', machine='saw'), part(4, 600, 80, 3, group='CF'))
        f = os.path.join(self.d, 'd.xlsx'); pd.DataFrame([dict(Bom=NEW, SO='S1', CF=3, TC=3, TN=3, CB=3)]).to_excel(f, index=False)
        lib = os.path.join(self.d, 'lib'); os.makedirs(lib); [os.symlink(os.path.join(self.cfg['library_root'], n), os.path.join(lib, n)) for n in os.listdir(self.cfg['library_root']) if n not in ('90_Plans', '97_App')]
        os.makedirs(os.path.join(lib, '90_Plans')); cfg = self.cfg | dict(library_root=lib)
        with open(f, 'rb') as x: did = runner.save_upload('d.xlsx', x.read())
        did = did['id'] if isinstance(did, dict) else did; self.assertEqual(runner.preview(cfg, did)['errors'], [])
        runner.start(cfg, did=did, start_date='2027-01-02', first=[], nesting=False); end = time.monotonic() + 120
        while runner._alive(runner._STATE['proc']): self.assertLess(time.monotonic(), end); time.sleep(.2)
        folder = runner._STATE['folder']
        with open(os.path.join(folder, 'app_run.log'), encoding='utf-8') as x: log = x.read()
        self.assertIn('RELEASE OK', log, log[-3000:]);
        with open(next(os.path.join(folder, n) for n in os.listdir(folder) if n.endswith('_release_check.txt')), encoding='utf-8') as x: self.assertIn(f'from the project drawing: {NEW} (version 1) | from the old data: none', x.read())
        book = next(n for n in os.listdir(folder) if n.endswith('.xlsx') and n.startswith('Cutting_Plan'))
        plan = plans.read_plan(cfg, os.path.relpath(os.path.join(folder, book), lib)); self.assertEqual(plan['drawings'], [dict(model=NEW, version=1, use=1)])
        self.assertEqual(sorted((r['Part'].split(' (')[0], r['Qty (pcs)']) for r in plan['bodor']), [('3mm MS 4', 6), ('5mm MS 1', 6), ('5mm MS 2', 6)])


if __name__ == '__main__': unittest.main()
