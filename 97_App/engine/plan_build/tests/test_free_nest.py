# Free nesting (#378, ADR 0039): a part's rows are the plan's own rows of one unit of its model (plan.py), scaled to the
# pieces asked; the nest is the plan's own (nesting.nest_groups); drawings, DXF files and result.json come out of one job.
# Run in their own processes: nesting reads its method settings once, at import.
import json, os, subprocess, sys, tempfile, unittest
from unittest import mock
PLAN = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plan')
SCRIPT = os.path.join(PLAN, 'free_nest.py')
sys.path.insert(0, PLAN)
import free_nest as F
import nest_hybrid as HY
MODEL = '14002E13M13'        # a model of the fixture plan (L_base_app_pLAN1_06_07Dec.pkl)


def run(*args, cwd):
    r = subprocess.run([sys.executable, SCRIPT, *args], cwd=cwd, capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    return r


class FreeNest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp(prefix='free_nest_')
        run('parts', os.path.join(cls.d, 'w'), MODEL, cwd=cls.d)
        cls.parts = json.load(open(os.path.join(cls.d, 'w', 'parts.json'), encoding='utf-8'))[MODEL]

    def test_parts_are_the_plans_rows_of_one_unit(self):
        P = self.parts
        self.assertGreater(len(P), 10)
        self.assertTrue(all(set(p) == {'model', 'assy', 'part', 'thk', 'mat', 'size', 'per_unit', 'L', 'W'} for p in P))
        self.assertTrue(all(p['assy'] in F.ASSYS and p['per_unit'] >= 1 and 'x' in p['size'] for p in P))
        self.assertIn(('CB', 'Front Cover (1580×666)', 3.0, 'MS HR', '1500x3000'), {(p['assy'], p['part'], p['thk'], p['mat'], p['size']) for p in P})

    def test_a_model_without_laser_parts_has_none_and_does_not_fail(self):
        run('parts', os.path.join(self.d, 'e'), 'NO-PARTS', cwd=self.d)
        with open(os.path.join(self.d, 'e', 'parts.json'), encoding='utf-8') as f: self.assertEqual(json.load(f), {'NO-PARTS': []})

    def test_rows_scale_the_unit_row_and_name_what_is_missing(self):
        import pandas as pd
        U = pd.DataFrame([dict(model=MODEL, assy='CB', part='Plate', thk=3.0, mat='MS HR', size='1500x3000', qty=2, sheets=0.10, L=100.0, W=50.0, units=1)])
        line = dict(model=MODEL, assy='CB', part='Plate', thk=3, mat='MS HR', size='1500x3000', qty=7, units=0)
        W, missing = F.rows_of([line, dict(line, part='Nope')], U)
        self.assertEqual((len(W), W.qty[0], W.sheets[0], W.units[0], W.machine[0], W.day[0]), (1, 7, 0.35, 0, 'Bodor', 'Free'))
        self.assertEqual([m['part'] for m in missing], ['Nope'])
        self.assertIn('not a Bodor part', missing[0]['reason'])

    def test_a_line_on_the_sheet_a_person_chose(self):
        import pandas as pd
        U = pd.DataFrame([dict(model=MODEL, assy='CB', part='Plate', thk=3.0, mat='MS HR', size='1500x3000', qty=2, sheets=0.10, L=1400.0, W=50.0, units=1)])
        line = dict(model=MODEL, assy='CB', part='Plate', thk=3, mat='MS HR', size='1500x3000', qty=2, units=1)
        W, missing = F.rows_of([dict(line, sheet='1220x2440'), dict(line, sheet='1000x1300')], U)
        self.assertEqual((list(W['size']), list(W.sheets)), (['1220x2440'], [0.15])); self.assertIn('does not fit a sheet of 1000x1300', missing[0]['reason'])
        W, missing = F.rows_of([line], U.assign(L=2035.0, W=2012.0))                         # larger than its own sheet: named, and the others are nested
        self.assertEqual((len(W), len(missing)), (0, 1))

    @unittest.skipUnless(os.path.isfile(HY.EXE), 'Nestbolt is not here')
    def test_the_free_room_of_the_larger_sheets_comes_first(self):
        """a wall that only 1500x3000 holds leaves room beside it for the plate that would open a 1220x2440 sheet; a sheet that a person chose stays"""
        script = '''if 1:
            import os, sys; sys.path.insert(0, sys.argv[1]); os.environ['NEST_ROWS'] = '1'
            import pandas as pd, free_nest as F, nesting
            line = lambda part, q, **k: dict(model='M', assy='TN', part=part, thk=5.0, mat='MS HR', size='1500x3000' if part == 'Wall' else '1220x2440', qty=q, units=q, **k)
            U = pd.DataFrame([dict(line('Wall', 1), sheets=1.0, L=1952.0, W=1400.0), dict(line('Plate', 1), sheets=0.5, L=1200.0, W=900.0)])
            for chosen in ({}, dict(sheet='1220x2440')):
                W, _ = F.rows_of([line('Wall', 3), line('Plate', 3, **chosen)], U)
                W, B = F._larger_first(W, nesting.nest_groups(nesting.library(), F.DAY, list(W.groupby(F.GROUP, sort=True))))
                print([(b['size'], len(b['bins'])) for b in B], sorted(zip(W.part, W['size'], W.qty)))
        '''
        r = subprocess.run([sys.executable, '-c', script, PLAN], cwd=self.d, capture_output=True, text=True, timeout=600)
        self.assertEqual(r.stdout.split('\n')[:2], ["[('1500x3000', 3)] [('Plate', '1500x3000', 3), ('Wall', '1500x3000', 3)]",
                         "[('1220x2440', 2), ('1500x3000', 3)] [('Plate', '1220x2440', 3), ('Wall', '1500x3000', 3)]"], r.stderr[-1500:])

    def test_the_ways_not_taken_are_drawn(self):
        job = os.path.join(self.d, 'ways'); os.makedirs(job, exist_ok=True)
        lines = [dict({k: v for k, v in p.items() if k not in ('per_unit', 'L', 'W')}, qty=p['per_unit'] * 4, units=4, sheet='1250x3000') for p in self.parts if p['size'] == '1500x3000' and p['thk'] == 3.0]
        with open(os.path.join(job, 'job.json'), 'w', encoding='utf-8') as f: json.dump(dict(method='repeat_fill', lines=lines), f)
        run('nest', job, cwd=job)
        with open(os.path.join(job, 'out', 'result.json'), encoding='utf-8') as f: b = json.load(f)['blocks'][0]
        self.assertEqual((b['size'], b['placed']), ('1250x3000', sum(x['qty'] for x in lines)))
        self.assertTrue(b['ways'] and b['way']); self.assertLessEqual(len(b['others']), F.OTHER_WAYS)
        self.assertNotIn((b['sheets'], b['way_programs']), [(x['sheets'], x['programs']) for x in b['others']])
        self.assertTrue(b['others'] or len({w.rsplit(' ', 1)[1] for w in b['ways'].split('; ')}) == 1, b['ways'])
        for x in b['others']:
            self.assertEqual((sum(l['sheets'] for l in x['layouts']), sum(l['sheets'] * l['pieces'] for l in x['layouts'])), (x['sheets'], b['placed']))
            for l in x['layouts']: self.assertTrue(os.path.exists(os.path.join(job, 'out', l['image'])), l)

    @unittest.skipUnless(os.path.isfile(HY.EXE), 'Nestbolt is not here')
    def test_the_edge_that_was_asked_for_and_the_usual_one_without(self):
        """the same parts with one store of nests between them: 3 mm where nothing is asked, also after a nesting with another edge"""
        import pandas as pd
        lines = [dict({k: v for k, v in p.items() if k not in ('per_unit', 'L', 'W')}, qty=p['per_unit'], units=1) for p in self.parts if p['size'] == '1500x3000' and p['thk'] == 3.0]; store = os.path.join(self.d, 'edge_store')
        for name, more, edge in (('edge_a', dict(edge=0.5), 0.5), ('edge_b', {}, 3.0)):
            job = os.path.join(self.d, name); os.makedirs(job, exist_ok=True)
            with open(os.path.join(job, 'job.json'), 'w', encoding='utf-8') as f: json.dump(dict(method='repeat_fill', lines=lines, **more), f)
            with mock.patch.dict(os.environ, NEST_CACHE=store, NEST_ROWS='1'): run('nest', job, cwd=job)
            B, P = (pd.read_csv(os.path.join(job, 'out', f'nest_{x}.csv')) for x in ('blocks', 'placements')); self.assertEqual(set(B.edge_mm), {edge})
            self.assertAlmostEqual(min(P.x_mm.min(), P.y_mm.min()), edge, delta=0.05)

    def test_a_job_nests_draws_and_exports(self):
        job = os.path.join(self.d, 'job'); os.makedirs(job, exist_ok=True)
        lines = [dict(p, qty=p['per_unit'] * 2, units=2) for p in self.parts if p['size'] == '1500x3000' and p['thk'] == 3.0]
        lines = [{k: v for k, v in x.items() if k not in ('per_unit', 'L', 'W')} for x in lines]
        lines.append(dict(lines[0], part='Not a part', units=0))
        with open(os.path.join(job, 'job.json'), 'w', encoding='utf-8') as f: json.dump(dict(method='repeat_fill', lines=lines), f)
        r = run('nest', job, cwd=job)
        self.assertIn('nesting: drawings and DXF files', r.stderr)
        R = json.load(open(os.path.join(job, 'out', 'result.json'), encoding='utf-8'))
        want = sum(x['qty'] for x in lines[:-1])
        self.assertEqual((R['totals']['pieces'], R['totals']['placed']), (want, want))
        self.assertEqual(len(R['blocks']), 1)
        self.assertEqual(R['totals']['use_pct'], R['blocks'][0]['util_pct']); self.assertGreaterEqual(R['totals']['pierces'], want); self.assertGreater(R['totals']['cut_m'], 1)
        self.assertEqual([m['part'] for m in R['missing']], ['Not a part'])
        for b in R['blocks']:
            for l in b['layouts']:
                self.assertTrue(os.path.exists(os.path.join(job, 'out', l['image'])), l)
                self.assertTrue(l['dxf'].endswith('.dxf') and os.path.exists(os.path.join(job, 'out', l['dxf'])), l)
        self.assertTrue(os.path.exists(os.path.join(job, 'out', 'nest_dxf', 'ALL_DXF.zip')))
        self.assertEqual(R['dxf_error'], '')
        import pandas as pd                       # #465 the use per thickness beside the operator's, one row + 'all'
        K = pd.read_csv(os.path.join(job, 'out', 'nest_kpis.csv'))
        NB = pd.read_csv(os.path.join(job, 'out', 'nest_blocks.csv'))
        self.assertEqual(list(K.material), ['MS HR', 'all'])
        self.assertEqual(int(K.sheets.iloc[-1]), int(NB.drawing_sheets.sum()))
        self.assertTrue(0 < K.use_pct.iloc[0] <= 100 and 0 < K.operator_pct.iloc[0] <= 100)


if __name__ == '__main__':
    unittest.main()
