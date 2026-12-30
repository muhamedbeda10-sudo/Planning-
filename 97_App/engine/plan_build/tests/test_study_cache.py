"""B2: the batch study is kept per model: the same model with the same rows, library and settings is not studied again, and what
changes the study makes it again. Fixture and settings of test_batch_study (two days of an app run, rectangles).
Usage: python -m pytest 97_App/engine/plan_build/tests/test_study_cache.py"""
import copy, json, os, shutil, sys, tempfile, unittest
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(HERE, '..', 'plan'), HERE]
import batch_study as BS, nest_patterns as NP, nest_preview as PV, nesting, study_cache as SC
from test_batch_study import D1, D2, fixture

SMALL = ['10017E11M11', '14002E13M13', '44003E19M13']
A, B, C = SMALL


class Kept(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.dir = t.name; self.kept = os.path.join(t.name, 'kept')
        p = mock.patch.object(nesting, 'TRUE_SHAPES', False); p.start(); self.addCleanup(p.stop)
        self.R, S = fixture(); self.S = {d: [u for u in us if u['model'] in SMALL] for d, us in S.items()}

    def studied(self, R=None, S=None):
        """-> (the study, the models that were studied for it)"""
        asked, one = [], BS.study_model
        def seen(L, sched, model, units, **kw): asked.append(model); return one(L, sched, model, units, ks=[1], **{k: v for k, v in kw.items() if k != 'ks'})
        with mock.patch.object(BS, 'study_model', seen):
            fresh = lambda L, sched, models: BS.study(L, sched, models=models, workers=1)
            return SC.study(self.R if R is None else R, S or self.S, self.kept, fresh), asked

    def test_the_second_study_is_read(self):
        a, asked = self.studied(); self.assertEqual(asked, SMALL); self.assertEqual(list(a), SMALL)
        b, asked = self.studied(); self.assertEqual(asked, []); self.assertEqual(json.dumps(a), json.dumps(b))

    def test_other_days_are_the_same_study(self):
        self.studied(); moved = {'01-Jan Fri': self.S[D2], '02-Jan Sat': self.S[D1]}
        self.assertEqual(self.studied(S={d: us for d, us in zip(('10-Dec Thu', '12-Dec Sat'), self.S.values())})[1], [])
        self.assertEqual({k: v['units'] for k, v in self.studied(S=moved)[0].items()}, {k: v['units'] for k, v in self.studied()[0].items()})

    def test_a_changed_row_studies_its_model_only(self):
        self.studied(); S = copy.deepcopy(self.S)
        next(u for us in S.values() for u in us if u['model'] == A)['units'] += 1
        self.assertEqual(self.studied(S=S)[1], [A])
        R = self.R.copy(); i = R.index[R.model == B][0]; R.loc[i, 'qty'] *= 2
        self.assertEqual(self.studied(R=R)[1], [B])
        R = self.R.copy(); i = R.index[R.model == C][0]; R.loc[i, 'machine'] = 'Bodor 1' if R.at[i, 'machine'] == 'Bodor 2' else 'Bodor 2'
        self.assertEqual(self.studied(R=R)[1], [C])

    def test_a_changed_part_in_the_library_studies_its_model_only(self):
        self.studied(); lib = PV._Lib(None); D = BS.model_rows(self.R, self.S, A)
        mine = next(r['outline'] for b in BS._blocks(lib, D) for r in b['rows'] if isinstance(r['outline'], str)); o = copy.deepcopy(lib.O[mine])
        o['outer'] = [[x, y] for x, y in o['outer'][1:] + o['outer'][:1]]      # the same size, another drawing
        others = {r['outline'] for m in (B, C) for b in BS._blocks(lib, BS.model_rows(self.R, self.S, m)) for r in b['rows']}
        with mock.patch.object(nesting, 'outlines', lambda O=dict(lib.O, **{mine: o}): O):
            self.assertEqual(self.studied()[1], [A] + [m for m in (B, C) if mine in others])

    def test_a_changed_rule_program_or_setting_studies_all(self):
        self.studied(); rules, use = SC.FILES; new = os.path.join(self.dir, 'rules.csv')
        with open(rules, encoding='utf-8') as f, open(new, 'w', encoding='utf-8') as g: g.write(f.read() + '\n')
        for what in (mock.patch.object(SC, 'FILES', [new, use]), mock.patch.object(NP, 'PATH', new), mock.patch.dict(os.environ, SHEET_LIMIT='pct:9')):
            with what: self.assertEqual(self.studied()[1], SMALL)

    def test_a_release_studies_all(self):
        self.studied(); shutil.copytree(SC.HERE, os.path.join(self.dir, 'plan'), ignore=shutil.ignore_patterns('__pycache__'))
        with mock.patch.object(SC, 'HERE', os.path.join(self.dir, 'plan')):
            self.assertEqual(self.studied()[1], [])                                     # the same code in another build's folder
            with open(os.path.join(SC.HERE, 'nest_engine.py'), 'a') as f: f.write('# changed')
            self.assertEqual(self.studied()[1], SMALL)
        lab = os.path.join(self.dir, 'lab.py'); open(lab, 'w').close()                          # a program of the lab changed
        with mock.patch.object(SC.NW, 'lab_files', lambda: [lab]): self.assertEqual(self.studied()[1], SMALL)
        with mock.patch.object(SC.shapely, '__version__', 'another'): self.assertEqual(self.studied()[1], SMALL)

    def test_a_broken_file_is_studied_again(self):
        self.studied(); f = os.path.join(self.kept, sorted(os.listdir(self.kept))[0])
        for bad in ('{"mod', 'null', '{"model": "X", "options": [1]}'):
            open(f, 'w').write(bad); self.assertEqual(len(self.studied()[1]), 1, bad); self.assertEqual(self.studied()[1], [])

    def test_a_folder_that_cannot_be_used_stops_nothing(self):
        open(self.kept, 'w').close(); a, asked = self.studied(); self.assertEqual((asked, list(a)), (SMALL, SMALL))      # a file in the way

    def test_the_program_writes_what_the_study_writes(self):
        """the files of batch_study.main, without the folder, with it empty and with it full"""
        L, S = os.path.join(self.dir, 'L.pkl'), os.path.join(self.dir, 's.json'); self.R.to_pickle(L); json.dump({D1: [u for u in self.S[D1] + self.S[D2] if u['model'] == B]}, open(S, 'w'))
        out = []
        for n, folder in enumerate(('', self.kept, self.kept)):
            f = [os.path.join(self.dir, f'{x}{n}.json') for x in ('study', 'k')]
            with mock.patch.dict(os.environ, STUDY_CACHE=folder), mock.patch.object(BS, 'study_model', wraps=BS.study_model) as one:
                SC.main(['', L, S, f[0], os.path.join(self.dir, 'none'), f[1]]); self.assertEqual(one.call_count, (1, 1, 0)[n])
            out.append([open(x, encoding='utf-8').read() for x in f])
        self.assertEqual(out[0], out[1]); self.assertEqual(out[1], out[2])


if __name__ == '__main__':
    unittest.main()
