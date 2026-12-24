"""D223: a release waits while the planner builds, and an app that starts closes the build its last stop cut.
Seen 24-12: a restart in mid-build left the row 'running' for ever, with no way to delete it."""
import http.server, importlib.util, json, os, sys, tempfile, threading, unittest
from unittest import mock
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
from core import db, runner, trash
from core.common import append_row, read_csv, update_row

_s = importlib.util.spec_from_file_location('wait_idle', os.path.join(os.path.dirname(APP), 'scripts', 'wait_idle.py'))
wait_idle = importlib.util.module_from_spec(_s); _s.loader.exec_module(wait_idle)


class Wait(unittest.TestCase):
    def go(self, answers, limit_s=600):
        """the answers one after the other, the last one for ever; the clock moves only by the sleeps -> (reason, asked, slept)"""
        t = [0.0]; n = [0]

        def ask():
            a = answers[min(n[0], len(answers) - 1)]; n[0] += 1
            if isinstance(a, Exception): raise a
            return a
        why = wait_idle.wait(ask, limit_s, 30, sleep=lambda s: t.__setitem__(0, t[0] + s), clock=lambda: t[0], say=lambda *_: None)
        return why, n[0], t[0]

    def test_free_goes_at_once(self):
        self.assertEqual(self.go([dict(busy=False)]), (None, 1, 0))

    def test_waits_for_the_build(self):
        self.assertEqual(self.go([dict(busy=True, run=True)] * 3 + [dict(busy=False)]), (None, 4, 90))

    def test_never_past_the_limit(self):
        why, _, slept = self.go([dict(busy=True, run=True)])
        self.assertIn('still runs after 10 minutes', why); self.assertEqual(slept, 600)

    def test_no_answer_is_no_yes(self):
        why, asked, _ = self.go([ValueError('a login page')])
        self.assertIn('does not answer', why); self.assertEqual(asked, wait_idle.TRIES)
        self.assertIsNone(self.go([OSError(), OSError(), dict(busy=False)])[0])        # one short cut of the network is not the end

    def serve(self, status, body):
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(status); self.end_headers(); self.wfile.write(body)

            def log_message(self, *_): pass
        s = http.server.HTTPServer(('127.0.0.1', 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close); self.addCleanup(s.shutdown)
        return f'http://127.0.0.1:{s.server_address[1]}/planning/api/busy'

    def test_only_the_planners_own_answer_counts(self):
        self.assertFalse(wait_idle.ask(self.serve(200, b'{"busy": false, "run": false}'))['busy'])
        for status, body in ((200, b'<html>Sign in</html>'), (200, b'{"busy": "no"}'), (200, b'[]'), (401, b'{}'), (502, b'')):
            with self.assertRaises((ValueError, OSError)): wait_idle.ask(self.serve(status, body))

    def test_a_mistyped_address_is_not_in_the_log(self):
        for url in ('http://planner host/planning', 'http://planner:80x/planning'):
            with mock.patch.dict(os.environ, PLANNER_URL=url), mock.patch.object(wait_idle, 'TRIES', 1), mock.patch('builtins.print') as p:
                self.assertEqual(wait_idle.main(), 1)
            said = str(p.call_args_list); self.assertNotIn('planner host', said); self.assertNotIn('80x', said)

    def test_without_an_address_it_does_not_go(self):
        with mock.patch.dict(os.environ, PLANNER_URL=''), mock.patch('builtins.print'):
            self.assertEqual(wait_idle.main(), 1)


class CutBuild(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.root = d.name; self.cfg = dict(library_root=d.name); self.csv = os.path.join(d.name, 'app_runs.csv')
        p = mock.patch.object(runner, 'RUNS_CSV', self.csv); p.start(); self.addCleanup(p.stop)

    def row(self, rid, status, excel=False):
        folder = os.path.join('90_Plans', rid); os.makedirs(os.path.join(self.root, folder))
        if excel: open(os.path.join(self.root, folder, f'Cutting_Plan_TX_{rid}_v1.xlsx'), 'w').close()
        append_row(self.csv, runner.RUN_COLS, dict(run_id=rid, folder=folder, status=status, error=''))

    def rows(self): return {r['run_id']: r for r in read_csv(self.csv)[1]}

    def test_the_cut_build_is_closed_and_can_be_deleted(self):
        self.row('R1', 'done'); self.row('R2', 'running'); self.row('R3', 'running', excel=True); self.row('R4', 'release_failed')
        self.assertEqual(runner.close_cut_builds(self.cfg), ['R2', 'R3'])
        r = self.rows()
        self.assertEqual([r[k]['status'] for k in ('R1', 'R2', 'R3', 'R4')], ['done', 'failed', 'failed', 'release_failed'])
        self.assertIn('Build it again', r['R2']['error']); self.assertEqual(r['R1']['error'], '')
        self.assertEqual(r['R2']['excel'], ''); self.assertTrue(r['R3']['excel'].endswith('Cutting_Plan_TX_R3_v1.xlsx'))   # stopped in its release check
        self.assertEqual(runner.close_cut_builds(self.cfg), [])
        c = db.connect(':memory:'); self.addCleanup(c.close); db.migrate(c)
        trash.delete_run(self.cfg, 'R2', c); trash.delete_run(self.cfg, 'R3', c)
        # the builds file is written by the app itself: a delete is no database edit against it (a conflict at every start)
        self.assertEqual([r[0] for r in c.execute("SELECT table_name FROM audit_log WHERE op='delete' ORDER BY id")], ['builds', 'plans'])
        self.assertEqual([self.rows()[k]['status'] for k in ('R2', 'R3')], ['deleted', 'deleted'])
        self.assertFalse(os.path.exists(os.path.join(self.root, '90_Plans', 'R3')))

    def test_a_build_of_this_run_of_the_app_is_not_touched(self):
        self.row('R1', 'running')
        with mock.patch.dict(runner._STATE, run_id='R1'):
            self.assertEqual(runner.close_cut_builds(self.cfg), [])
        self.assertEqual(self.rows()['R1']['status'], 'running')

    def test_the_old_container_that_still_ends_its_build_wins(self):
        self.row('R1', 'running'); runner.close_cut_builds(self.cfg)
        update_row(self.csv, runner.RUN_COLS, 'run_id', 'R1', dict(status='done', error=''))
        self.assertEqual(runner.close_cut_builds(self.cfg), []); self.assertEqual(self.rows()['R1']['status'], 'done')

    def test_the_app_does_it_when_it_starts(self):
        import inspect, app
        src = inspect.getsource(app.main)
        self.assertLess(src.index('close_cut_builds'), src.index('serve_forever()'))


if __name__ == '__main__':
    unittest.main()
