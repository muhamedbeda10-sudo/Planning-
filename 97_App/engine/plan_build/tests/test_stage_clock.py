"""B4: stage_times.json, the clock of a build: every stage with its seconds, the solver starts and the nests from the cache;
the stages add up to the build. run_thu.py is run here on stand-ins for the engine's programs.
Usage: python -m pytest 97_App/engine/plan_build/tests/test_stage_clock.py"""
import json, os, shutil, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); PLAN = os.path.join(HERE, '..', 'plan'); sys.path.insert(0, PLAN)
import stage_clock

NAP = 'import time; time.sleep(0.3)\n'
CHILD = 'import stage_clock, os; C = stage_clock.Clock(stage_clock.PARTS)\n' + NAP
STUBS = {
    'plan.py': NAP + "import json, pandas as pd; pd.DataFrame([dict(a=1)]).to_pickle('L.pkl'); open('erp_fix.csv', 'w').write('a\\n'); open('sched.json', 'w').write('{}')\n",
    'study_cache.py': NAP, 'nest_preview.py': NAP,
    'build_xlsx3.py': CHILD + "import json; json.dump(dict(flags=[], prof={}), open('other.json', 'w')); json.dump({}, open('fingerprint.json', 'w')); open('raw_plan.xlsx', 'w').close()\n"
                      "open(os.environ['NEST_COUNT'], 'a').write('solve k1\\nhit k1\\nfail k2\\n'); C.lap('nesting')\n" + NAP + "C.lap('drawings')\n",
    'office.py': "import os, shutil, time\ndef recalc(files, out):\n    time.sleep(0.3); os.makedirs(out, exist_ok=True); [shutil.copy(f, out) for f in files]\n",
    'release_check2.py': CHILD + "open(os.environ['NEST_COUNT'], 'a').write('hit k1\\nhit k1\\nfail k2\\n'); C.alongside('beside', 9); C.lap('nesting again'); print('RELEASE OK')\n"}
DEMAND = NAP + "import json; json.dump(dict(per_day=[dict(day='D1', date='2026-12-01')]), open('schedule_report.json', 'w'))\n"


class Build(unittest.TestCase):
    def build(self, **stubs):
        """a build of the stand-ins -> (exit code, stage_times.json, the build's own printed total)"""
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d, True)
        eng, folder = os.path.join(d, 'eng'), os.path.join(d, '90_Plans', 'P'); src = os.path.join(eng, 'plan_build', 'plan')
        os.makedirs(src); os.makedirs(os.path.join(folder, 'input')); os.makedirs(os.path.join(d, '10_TX_Library'))
        for f in ('A.pkl', 'B.pkl'): open(os.path.join(eng, 'plan_build', f), 'w').close()
        for f in (os.path.join(d, '10_TX_Library', 'tx_cut_parts.csv'), os.path.join(folder, 'input', 'pLAN 1.xlsx')): open(f, 'w').close()
        for n, code in {**STUBS, **stubs}.items():
            with open(os.path.join(src, n), 'w') as f: f.write(code)
        [shutil.copy(os.path.join(PLAN, n), src) for n in ('stage_clock.py', 'parts_source.py', 'clroot.py')]; shutil.copy(os.path.join(HERE, '..', '..', 'runner', 'run_thu.py'), folder)
        with open(os.path.join(folder, 'make_demand.py'), 'w') as f: f.write(DEMAND)
        with open(os.path.join(folder, 'sched_params.json'), 'w') as f: f.write('{}')
        r = subprocess.run([sys.executable, 'run_thu.py'], cwd=folder, env=dict(os.environ, ATC_ENGINE=eng, NEST='1', PLAN_NAME='T'), capture_output=True, text=True)
        with open(os.path.join(folder, 'stage_times.json'), encoding='utf-8') as f: return r, json.load(f)

    def test_the_stages_add_up_to_the_build(self):
        r, t = self.build(); self.assertEqual(r.returncode, 0, r.stderr); self.assertTrue(t['done'])
        S = {x['stage']: x for x in t['stages']}; total = float(r.stdout.rsplit('TOTAL ', 1)[1].split()[0])      # whole seconds, as the build prints it
        self.assertAlmostEqual(t['total_s'], total, delta=1.0)
        self.assertLessEqual(abs(sum(x['seconds'] for x in t['stages']) - t['total_s']), max(0.02 * t['total_s'], 0.05 * len(S)))
        self.assertEqual(list(S), ['copying the build code', 'demand, first pass', 'plan rows, first pass', 'batch study', 'demand and days', 'plan rows',
                                   'workbook and nesting', 'recalculating the workbook', 'flags and build record', 'release check', 'reading the verdict'])
        self.assertEqual([p['part'] for p in S['workbook and nesting']['parts']], ['nesting', 'drawings'])
        self.assertNotIn('parts', S['plan rows'])                          # a stage with no clock of its own does not show another one's parts
        # a nest solved in a stage and read again there is no hit; one solved before is one, however often it is read; a failed one starts again
        self.assertEqual([(S[k]['solver_starts'], S[k]['failed'], S[k]['cache_hits']) for k in ('workbook and nesting', 'release check')], [(2, 1, 0), (1, 1, 1)])
        self.assertEqual((t['solver_starts'], t['failed'], t['cache_hits']), (3, 2, 1))      # the stages' together
        self.assertEqual([p.get('alongside') for p in S['release check']['parts']], [True, None])
        self.assertIn('nesting again', r.stdout)

    def test_a_build_that_stops_leaves_the_times_it_had(self):
        r, t = self.build(**{'build_xlsx3.py': 'raise SystemExit(3)'}); self.assertNotEqual(r.returncode, 0)
        self.assertNotIn('done', t); self.assertEqual(t['stages'][-1]['stage'], 'workbook and nesting')

    def test_half_a_line_is_left_for_the_next_look(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'c'); open(p, 'w').write('solve a\nsol'); s = stage_clock.counts(p); self.assertEqual(s, (1, 0, 0, 8))
            open(p, 'a').write('ve b\nhit a\n'); self.assertEqual(stage_clock.counts(p, s[3])[:3], (1, 0, 1))
            self.assertEqual(stage_clock.counts(None), (0, 0, 0, 0)); self.assertEqual(stage_clock.counts(os.path.join(d, 'none'))[:3], (0, 0, 0))


if __name__ == '__main__':
    unittest.main()
