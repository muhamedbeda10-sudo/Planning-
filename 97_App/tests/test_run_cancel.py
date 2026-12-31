"""The build as the app runs it (runner.start), with a stand-in for the engine's script: a build is stopped on request with
everything it started (POST /api/run/cancel), and a plan is built again from its own copies, not from the upload.
The stand-in run_thu.py says who runs, then waits for the file `go` beside the demand folder and ends as a good build."""
import datetime as dt, json, os, shutil, subprocess, sys, tempfile, threading, time, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
import app  # noqa: E402
from core import backlog, db, nest_settings, plans, runner, trash  # noqa: E402
from core.common import read_csv  # noqa: E402

BUILD = '''import json, os, subprocess, sys, time
here = os.path.dirname(os.path.abspath(__file__)); name = os.environ['PLAN_NAME']
child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])
with open(os.path.join(here, 'pids.tmp'), 'w') as f: json.dump([os.getpid(), child.pid], f)
os.replace(os.path.join(here, 'pids.tmp'), os.path.join(here, 'pids.json'))
xl = os.path.join(here, f'Cutting_Plan_TX_{name}_v1.xlsx')
open(xl, 'w').close()                                  # as the engine: the Excel is there before its release check
while not os.path.exists(os.environ['TEST_GO']): time.sleep(0.02)
child.kill(); child.wait()
with open(os.path.join(here, f'{name}_v1_release_check.txt'), 'w') as f: f.write('RELEASE OK (1/1)\\n')
with open(os.path.join(here, 'demand_all.csv'), 'w') as f: f.write('model,so,mo,assy,open_units,source,due,kind\\nM1,S1,MO1,CF,2,weekly plan,2026-12-05,new\\n')
with open(os.path.join(here, 'schedule_report.json'), 'w') as f: json.dump(dict(per_day=[dict(day='05-Dec Sat', date='2026-12-05')]), f)
'''


def alive(pid):
    """a process that runs (one that ended and waits to be collected does not)"""
    try:
        with open(f'/proc/{pid}/stat') as f: return f.read().rpartition(')')[2].split()[0] not in 'ZX'
    except OSError: return False


def left(pids, wait=5):
    """the ones that still run; a killed process may need a moment to go on a loaded machine"""
    end = time.time() + wait
    while any(alive(p) for p in pids) and time.time() < end: time.sleep(.02)
    return [p for p in pids if alive(p)]


def files(folder):
    return {os.path.relpath(os.path.join(d, n), folder): (runner._sha(os.path.join(d, n)), os.path.getmtime(os.path.join(d, n))) for d, _, ns in os.walk(folder) for n in ns}


@unittest.skipUnless(os.path.isdir('/proc'), 'reads the processes from /proc')
class Builds(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(t.cleanup); self.root = t.name
        for d in ('runner', 'data', '10_TX_Library/nesting', '90_Plans'): os.makedirs(os.path.join(self.root, d))
        shutil.copy(os.path.join(APP, '..', nest_settings.RULES), os.path.join(self.root, nest_settings.RULES))
        self.w('runner/run_thu.py', BUILD); self.w('runner/make_day.py', ''); self.w('10_TX_Library/tx_models.csv', 'model_id,status\nM1,COMPLETE\n')
        self.go = os.path.join(self.root, 'go'); data = os.path.join(self.root, 'data')
        self.cfg = dict(app.CFG, library_root=self.root, runner_dir=os.path.join(self.root, 'runner'), python=sys.executable)
        for p in (mock.patch.dict(os.environ, dict(ATC_DB_PATH=os.path.join(data, 'atc.db'), TEST_GO=self.go)),
                  mock.patch.object(app, 'CFG', self.cfg), mock.patch.object(runner, 'DATA_DIR', data), mock.patch.object(trash, 'DATA_DIR', data),
                  mock.patch.object(runner, 'RUNS_CSV', os.path.join(data, 'app_runs.csv')), mock.patch.object(runner, 'NEST_CACHE_DIR', os.path.join(data, 'nest_cache')),
                  mock.patch.dict(runner._STATE, dict(run_id=None, proc=None, log=None, started=None, folder=None, waiter=None)),
                  mock.patch.object(app, '_TL', threading.local()), mock.patch.object(runner, '_CANCEL', set())):
            p.start(); self.addCleanup(p.stop)
        self.c = db.open_db(); self.addCleanup(self.c.close)
        self.addCleanup(self.settle)
        self.did = self.upload('WEEK.xlsx')

    def settle(self):
        """no build of a test outlives it"""
        runner.end_tree(runner._STATE['proc'])
        if runner._STATE['waiter']: runner._STATE['waiter'].join(10)

    def w(self, rel, text):
        with open(os.path.join(self.root, rel), 'w', encoding='utf-8') as f: f.write(text)

    def upload(self, name, units=2):
        import pandas as pd
        p = os.path.join(self.root, 'x.xlsx'); pd.DataFrame([dict(Bom='M1', SO='S1', CF=units, TC=None, TN=None, CB=None)]).to_excel(p, index=False)
        with open(p, 'rb') as f: return runner.save_upload(name, f.read())

    def start(self, **kw):
        r = runner.start(self.cfg, self.did, '2026-12-05', [], False, **kw)
        return r['run_id'], os.path.join(self.root, r['folder'])

    def finish(self):
        open(self.go, 'w').close(); runner._STATE['waiter'].join(20); os.remove(self.go)

    def pids(self, folder):
        for _ in range(500):
            if os.path.exists(os.path.join(folder, 'pids.json')):
                with open(os.path.join(folder, 'pids.json')) as f: return json.load(f)
            time.sleep(0.02)
        self.fail('the build did not start')

    def row(self, rid): return next(r for r in read_csv(runner.RUNS_CSV)[1] if r['run_id'] == rid)

    def excel(self, rid): return runner.excel_of_run(self.cfg, rid)

    def post(self, path, body):
        s = ThreadingHTTPServer(('127.0.0.1', 0), app.H); threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            req = urllib.request.Request(f'http://127.0.0.1:{s.server_address[1]}/planning{path}', method='POST', data=json.dumps(body).encode())
            with urllib.request.urlopen(req, timeout=20) as r: return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e: return e.code, json.loads(e.read())
        finally: s.shutdown(); s.server_close()

    # ---- a build is stopped
    def test_a_preview_is_stopped_with_all_it_started_and_the_next_one_starts(self):
        rid, folder = self.start(); pids = self.pids(folder)
        self.assertTrue(all(map(alive, pids)))
        with self.assertRaisesRegex(RuntimeError, 'being built now'): runner.start(self.cfg, self.did, '2026-12-05', [], False)
        t = time.monotonic()
        self.assertEqual(self.post('/api/run/cancel', dict(run_id=rid)), (200, dict(run_id=rid, status='cancelled')))
        self.assertLess(time.monotonic() - t, 5)
        self.assertFalse(runner.busy()['run']); self.assertEqual(left(pids), [])
        st = runner.status()
        self.assertEqual((st['running'], st['runs'][0]['run_id'], st['runs'][0]['status'], st['runs'][0]['excel']), (False, rid, 'cancelled', ''))
        self.assertTrue(os.path.isfile(os.path.join(folder, 'CANCELLED'))); self.assertTrue(st['log'].rstrip().endswith(runner.CANCEL_TEXT), st['log'][-200:])
        a = self.c.execute("SELECT * FROM audit_log WHERE table_name='builds'").fetchall()
        self.assertEqual([(x['row_key'], json.loads(x['after_json'])['status']) for x in a], [(rid, 'cancelled')])
        r2, f2 = self.start(); self.pids(f2); self.finish()
        self.assertEqual(self.row(r2)['status'], 'done')

    # ---- a build goes on into the nesting of its plan
    def last(self): return read_csv(runner.RUNS_CSV)[1][-1]

    def then(self, **kw):
        rid, folder = self.start(then_nest=True, **kw); self.pids(folder); return rid

    def test_a_build_goes_on_into_its_nesting(self):
        rid = self.then(); w = runner._STATE['waiter']; open(self.go, 'w').close(); w.join(20)
        n = self.last(); runner._STATE['waiter'].join(20)
        self.assertEqual((self.row(rid)['status'], self.row(rid)['nesting'], n['nesting'], n['nest_of']), ('done', 'no', 'yes', rid))
        self.assertEqual(self.row(n['run_id'])['status'], 'done'); self.assertEqual(len(read_csv(runner.RUNS_CSV)[1]), 2)      # and a nesting goes on into nothing
        self.assertEqual([x[0] for x in runner.nests_of(self.cfg, rid)], [n['run_id']])

    def test_it_does_not_go_on_without_the_tick_or_after_a_stop(self):
        rid, folder = self.start(); self.pids(folder); self.finish()
        rid2 = self.then(); runner.cancel(self.cfg, rid2, self.c)
        rid3 = self.then()                                                          # the stop comes as the build ends: its plan stands, nothing more starts
        with mock.patch.object(runner, 'end_tree', lambda p: open(self.go, 'w').close()):
            with self.assertRaisesRegex(RuntimeError, 'ended at the same moment'): runner.cancel(self.cfg, rid3, self.c)
        self.assertEqual([(r['run_id'], r['status']) for r in read_csv(runner.RUNS_CSV)[1]], [(rid, 'done'), (rid2, 'cancelled'), (rid3, 'done')])

    def test_it_does_not_go_on_from_a_plan_the_release_check_holds_back(self):
        self.then()
        with mock.patch.object(runner, 'finish_status', return_value=('release_failed', 'item 4', 'NOT RELEASED')): self.finish()
        self.assertEqual([r['status'] for r in read_csv(runner.RUNS_CSV)[1]], ['release_failed'])

    def test_a_nesting_that_does_not_start_is_said_on_the_plan(self):
        rid = self.then()
        with mock.patch.object(runner, '_free_running', return_value=True): self.finish()
        self.assertEqual(self.row(rid)['status'], 'done'); self.assertRegex(self.row(rid)['error'], 'its nesting did not start: A free nesting is running')

    def test_a_release_waits_until_the_nesting_has_started(self):
        rid = self.then(); seen = []; real = runner.finish_status, runner.nest_existing
        look = lambda f: lambda *a, **k: (seen.append((runner._alive(runner._STATE['proc']), runner.busy()['busy'])), f(*a, **k))[1]
        with mock.patch.object(runner, 'finish_status', look(real[0])), mock.patch.object(runner, 'nest_existing', look(real[1])): self.finish()
        self.assertEqual(seen[:2], [(False, True)] * 2); self.assertEqual(self.last()['nest_of'], rid)
        n = self.last()['run_id']
        with self.assertRaisesRegex(RuntimeError, 'nesting of this plan is running'): trash.delete_run(self.cfg, rid, self.c)
        runner.cancel(self.cfg, n, self.c); trash.delete_run(self.cfg, rid, self.c)

    def test_the_app_ends_before_the_nesting_has_started(self):
        rid = self.then()
        with mock.patch.object(runner, '_CLOSING', threading.Event()) as end: end.set(); self.finish()
        self.assertEqual((self.row(rid)['status'], self.row(rid)['error']), ('done', ''))
        with mock.patch.dict(runner._STATE, run_id=None): self.assertEqual(runner.close_cut_builds(self.cfg), [rid]); self.assertEqual(runner.close_cut_builds(self.cfg), [])
        self.assertRegex(self.row(rid)['error'], 'its nesting did not start: the planner was stopped')

    def test_a_token_that_brought_settings_nests_with_them(self):
        for vals, want in (({'max_split': 1}, True), (None, False)):
            with mock.patch.object(runner, 'nest_existing') as go: self.then(nest_vals=vals, by='claude'); self.finish()
            self.assertEqual((go.call_args.kwargs['by'], go.call_args.kwargs['may_set']), ('claude', want))

    def test_the_tick_goes_through_the_address(self):
        with mock.patch.object(runner, 'start', return_value=dict(run_id='R1')) as go:
            for b, want in ((dict(then_nest=True), True), ({}, False)):
                self.assertEqual(self.post('/api/run/start', dict(demand_id=self.did, start_date='2026-12-05', **b))[0], 200)
                self.assertIs(go.call_args.kwargs['then_nest'], want)
        with self.assertRaisesRegex(ValueError, 'nests already'): runner.start(self.cfg, self.did, '2026-12-05', [], True, then_nest=True)

    def test_a_stopped_build_is_no_plan(self):
        """its Excel can be there already, without its release check"""
        rid, folder = self.start(); self.pids(folder); time.sleep(0.2); runner.cancel(self.cfg, rid, self.c); rel = self.excel(rid)
        self.assertIsNotNone(rel); self.assertEqual(plans.list_plans(self.cfg), [])
        with self.assertRaisesRegex(ValueError, 'stopped before it was finished'): runner.accept_plan(self.cfg, rel, self.c)
        with self.assertRaisesRegex(ValueError, 'stopped before it was finished'): runner.nest_existing(self.cfg, rel, self.c)
        ck = os.path.join(folder, os.path.basename(rel).replace('Cutting_Plan_TX_', '').replace('.xlsx', '_release_check.txt'))
        with open(ck, 'w') as f: f.write('RELEASE OK (1/1)\n')             # stopped in its last moment: the verdict is there too
        with self.assertRaisesRegex(ValueError, 'stopped before it was finished'): runner.accept_plan(self.cfg, rel, self.c)
        self.assertFalse(backlog.is_accepted(self.c, rid))
        trash.delete_run(self.cfg, rid, self.c); self.assertEqual(self.row(rid)['status'], 'deleted')

    def test_started_again_within_the_same_second(self):
        class Still(dt.datetime):
            @classmethod
            def now(cls, tz=None): return cls(2026, 12, 5, 8, 0, 0)
        other = self.upload('OTHER.xlsx')
        with mock.patch.object(runner.dt, 'datetime', Still):
            seen = [self.start()]; self.pids(seen[0][1]); runner.cancel(self.cfg, seen[0][0], self.c)
            seen.append(self.start()); self.pids(seen[1][1]); runner.cancel(self.cfg, seen[1][0], self.c)       # the same file
            self.did = other; seen.append(self.start()); self.pids(seen[2][1]); self.finish()                    # another one
        self.assertEqual([x[0] for x in seen], ['R20261205-080000', 'R20261205-080001', 'R20261205-080002'])
        self.assertEqual([self.row(x[0])['status'] for x in seen], ['cancelled', 'cancelled', 'done'])

    def test_only_the_build_that_was_meant(self):
        r1, f1 = self.start(); self.pids(f1); runner.cancel(self.cfg, r1, self.c)
        r2, f2 = self.start(); pids = self.pids(f2)
        for late in (r1, 'R-none', None):                          # pressed twice, or too late: the build after it goes on
            with self.assertRaisesRegex(RuntimeError, 'not running any more'): runner.cancel(self.cfg, late, self.c)
        self.assertEqual(self.post('/api/run/cancel', {}), (400, dict(error='run_id is required')))
        self.assertTrue(all(map(alive, pids))); self.finish()
        self.assertEqual((self.row(r1)['status'], self.row(r2)['status']), ('cancelled', 'done'))
        with self.assertRaisesRegex(RuntimeError, 'not running any more'): runner.cancel(self.cfg, r2, self.c)
        self.assertEqual(self.row(r2)['status'], 'done')

    def test_a_build_that_ends_at_the_same_moment_keeps_its_result(self):
        rid, folder = self.start(); self.pids(folder)
        with mock.patch.object(runner, 'end_tree', lambda p: open(self.go, 'w').close()):
            with self.assertRaisesRegex(RuntimeError, 'ended at the same moment'): runner.cancel(self.cfg, rid, self.c)
        os.remove(self.go); self.assertEqual(self.row(rid)['status'], 'done'); self.assertFalse(runner.is_cancelled(folder))

    def test_the_nesting_of_an_accepted_plan_leaves_the_plan_as_it_was(self):
        rid, folder = self.start(); self.pids(folder); self.finish(); rel = self.excel(rid)
        runner.accept_plan(self.cfg, rel, self.c)
        now = lambda: (files(folder), self.row(rid), [[tuple(r) for r in self.c.execute(f'SELECT * FROM {t}')] for t in ('open_demand', 'open_demand_pieces', 'plan_replans')])
        was = now()
        n = runner.nest_existing(self.cfg, rel, self.c); nf = os.path.join(self.root, n['folder']); pids = self.pids(nf)
        runner.cancel(self.cfg, n['run_id'], self.c)
        self.assertEqual(left(pids), []); self.assertEqual(now(), was)
        self.assertEqual(runner.nests_of(self.cfg, rid), []); self.assertTrue(backlog.is_accepted(self.c, rid))
        n = runner.nest_existing(self.cfg, rel, self.c); self.pids(os.path.join(self.root, n['folder'])); self.finish()      # and it can be nested again
        self.assertEqual([x[0] for x in runner.nests_of(self.cfg, rid)], [n['run_id']])

    def test_the_app_ends_and_starts_again(self):
        rid, folder = self.start(); pids = self.pids(folder)
        with mock.patch.object(runner, '_CLOSING', threading.Event()):
            runner.close(); runner._STATE['waiter'].join(10)
        self.assertEqual(left(pids), []); self.assertEqual(self.row(rid)['status'], 'running')
        with mock.patch.dict(runner._STATE, run_id=None): runner.close_cut_builds(self.cfg)
        self.assertEqual((self.row(rid)['status'], self.row(rid)['error']), ('failed', runner.CUT_BUILD))

    def test_stopped_and_the_app_ends_before_its_row_is_closed(self):
        rid, folder = self.start(); self.pids(folder); runner.cancel(self.cfg, rid, self.c)
        runner.update_row(runner.RUNS_CSV, runner.RUN_COLS, 'run_id', rid, dict(status='running', error=''))
        with mock.patch.dict(runner._STATE, run_id=None): runner.close_cut_builds(self.cfg)
        self.assertEqual((self.row(rid)['status'], self.row(rid)['error']), ('cancelled', runner.CANCEL_TEXT))

    def test_the_app_ends_its_build_when_it_ends(self):
        with mock.patch.object(app.ThreadingHTTPServer, 'serve_forever', side_effect=SystemExit), mock.patch.object(runner, 'close') as end, \
                mock.patch.object(app.projects, 'close'), mock.patch.object(app.nest_lab, 'close'), \
                mock.patch.object(app.signal, 'signal'), mock.patch.object(sys, 'argv', ['app.py', '--no-browser']), mock.patch.dict(os.environ, ATC_PORT='0'):
            with self.assertRaises(SystemExit): app.main()
        end.assert_called_once_with()

    # ---- a plan is built again from its own copies
    def test_nesting_after_the_upload_was_deleted(self):
        rid, folder = self.start(); self.pids(folder); self.finish(); rel = self.excel(rid)
        with open(os.path.join(folder, 'input', 'WEEK.xlsx'), 'rb') as f: sent = f.read()
        trash.delete_upload(self.cfg, 'demand', self.did, self.c)
        with self.assertRaises(FileNotFoundError): runner.start(self.cfg, self.did, '2026-12-05', [], False)       # New plan still needs its upload
        n = runner.nest_existing(self.cfg, rel, self.c); nf = os.path.join(self.root, n['folder']); self.pids(nf); self.finish()
        self.assertEqual(self.row(n['run_id'])['status'], 'done')
        with open(os.path.join(nf, 'input', 'WEEK.xlsx'), 'rb') as f: self.assertEqual(f.read(), sent)
        self.assertEqual(runner.list_demand(self.cfg), [])

    def test_a_weeks_workbook_after_the_upload_was_deleted(self):
        """the factory's own file: its days are read from the workbook again, not only from the runner's table"""
        import openpyxl
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = 'WEEK-49'; ws['A1'] = '05/12/2026 TO 11/12/2026'; ws['A2'] = 'OVEN LOADING DATE'
        ws.cell(2, 7, 9)                                          # Wed 9 December
        for j, a in enumerate(runner.ASSY): ws.cell(3, 7 + j, a)
        m = '12345E16M15'; self.w('10_TX_Library/tx_models.csv', f'model_id,status\n{m},COMPLETE\n')
        ws.append([m, 'S1', 'MO1', None, None, 8, 2, 2, 2, 2]); p = os.path.join(self.root, 'w.xlsx'); wb.save(p)
        with open(p, 'rb') as f: sent = f.read()
        self.did = runner.save_upload('WEEK 49.xlsx', sent); self.assertTrue(runner.is_weekly(self.cfg, self.did))
        rid, folder = self.start(); self.pids(folder); self.finish(); trash.delete_upload(self.cfg, 'demand', self.did, self.c)
        n = runner.nest_existing(self.cfg, self.excel(rid), self.c); nf = os.path.join(self.root, n['folder']); self.pids(nf); self.finish()
        self.assertEqual(self.row(n['run_id'])['status'], 'done')
        with open(os.path.join(nf, 'input', 'weekly_plan.xlsx'), 'rb') as f: self.assertEqual(f.read(), sent)
        self.assertEqual(self.units(nf), [(m, 2)]); self.assertEqual(self.units(nf), self.units(folder))

    def test_a_file_with_a_finished_row(self):
        import pandas as pd
        p = os.path.join(self.root, 'x.xlsx'); self.w('10_TX_Library/tx_models.csv', 'model_id,status\nM1,COMPLETE\nM2,COMPLETE\n')
        pd.DataFrame([dict(Bom=m, SO='S1', CF=u, TC=None, TN=None, CB=None) for m, u in (('M1', 2), ('M2', None))]).to_excel(p, index=False)
        with open(p, 'rb') as f: self.did = runner.save_upload('TWO.xlsx', f.read())
        rid, folder = self.start(); self.pids(folder); self.finish(); trash.delete_upload(self.cfg, 'demand', self.did, self.c)
        n = runner.nest_existing(self.cfg, self.excel(rid), self.c); nf = os.path.join(self.root, n['folder']); self.pids(nf); self.finish()
        self.assertEqual(self.units(nf), [('M1', 2)])

    def units(self, folder):
        """the models and CF units of the table the engine reads"""
        import pandas as pd
        return [(r.Bom, int(r.CF)) for r in pd.read_excel(os.path.join(folder, 'input', 'pLAN 1.xlsx')).itertuples()]

    def test_a_build_says_who_asked_for_it(self):
        """a token's name (/api/v1/) stays with its plan"""
        rid, folder = self.start(by='claude'); self.pids(folder); self.finish()
        n = runner.nest_existing(self.cfg, self.excel(rid), self.c, by='claude'); nf = os.path.join(self.root, n['folder']); self.pids(nf); self.finish()
        for f in (folder, nf):
            with open(os.path.join(f, 'app_run_params.json'), encoding='utf-8') as x: self.assertEqual(json.load(x)['by'], 'claude')

    def test_its_plan_tracker_too(self):
        with open(os.path.join(self.root, 'x.xlsx'), 'rb') as f: tid = runner.save_tracker(self.cfg, 'tracker.xlsx', f.read())
        rid, folder = self.start(tracker_id=tid); self.pids(folder); self.finish()
        trash.delete_upload(self.cfg, 'tracker', tid, self.c)
        n = runner.nest_existing(self.cfg, self.excel(rid), self.c); nf = os.path.join(self.root, n['folder']); self.pids(nf); self.finish()
        self.assertTrue(os.path.isfile(os.path.join(nf, 'input', 'tracker.xlsx')))

    def test_which_copy_is_read(self):
        f = os.path.join(self.root, 'p'); os.makedirs(os.path.join(f, 'input')); at = lambda n: os.path.join(f, 'input', n)
        for n in ('A.xlsx', 'tracker.xlsx', 'pLAN 1.xlsx'): open(at(n), 'w').close()
        self.assertEqual(runner._own_demand(f, dict(demand='A.xlsx')), at('A.xlsx'))
        self.assertIsNone(runner._own_demand(f, dict(demand='tracker.xlsx', tracker='t')))       # that file is the plan's Plan Tracker
        for p in ({}, dict(demand='gone.xlsx')): self.assertIsNone(runner._own_demand(f, p))     # a plan that keeps none: the upload
        open(at('weekly_plan.xlsx'), 'w').close()                # a weekly plan named as the runner's own file: this is the whole one
        self.assertEqual(runner._own_demand(f, dict(demand='pLAN 1.xlsx')), at('weekly_plan.xlsx'))


LIKE_THE_SERVER = '''import ctypes, os, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
from core.common import end_tree
assert ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0) == 0      # PR_SET_CHILD_SUBREAPER: orphans fall to it, as to process 1
p = subprocess.Popen([sys.executable, '-c', 'import subprocess, time; [subprocess.Popen(["sleep", "60"]) for _ in range(3)]; print(1, flush=True); time.sleep(60)'],
                     stdout=subprocess.PIPE, start_new_session=True)
p.stdout.readline(); end_tree(p); p.wait(); end = time.time() + 10
def group():
    out = []
    for d in filter(str.isdigit, os.listdir('/proc')):
        try:
            with open(f'/proc/{d}/stat') as f: s = f.read().rpartition(')')[2].split()
        except OSError: continue
        if int(s[2]) == p.pid: out.append((d, s[0]))
    return out
while group() and time.time() < end: time.sleep(0.02)
print('left', group())
'''


@unittest.skipUnless(sys.platform.startswith('linux'), 'process 1 of a container')
class TheServer(unittest.TestCase):
    def test_nothing_stays_in_the_process_table(self):
        r = subprocess.run([sys.executable, '-c', LIKE_THE_SERVER, APP], capture_output=True, text=True, timeout=60)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, 'left []'), r.stderr)



if __name__ == '__main__':
    unittest.main()
